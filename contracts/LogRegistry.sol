// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

/**
 * @title LogRegistry
 * @notice Append-only tamper-evident registry for anchoring local log-chain block hashes
 *         and full-chain fingerprint checkpoints on Ethereum (Ganache).
 * @dev IMMUTABILITY DESIGN:
 *      Notice that this contract intentionally provides NO updateLog(), editLog(),
 *      or deleteLog() functions anywhere. Once a block hash is anchored via addLog(),
 *      it becomes permanently recorded in blockchain state and event logs.
 *      If an attacker alters, deletes, or re-mines blocks in the off-chain SQLite
 *      database, the on-chain hashes remain untouched and immediately expose the tampering.
 */
contract LogRegistry {
    /// @notice Address of the authorized system administrator (contract deployer).
    address public owner;

    /// @notice Represents a single anchored log-chain block.
    struct LogRecord {
        uint256 index;
        bytes32 dataHash;
        bytes32 blockHash;
        uint256 timestamp;
        address submitter;
    }

    /// @notice Represents an anchored chain-wide SHA-256 fingerprint checkpoint.
    struct Checkpoint {
        bytes32 chainFingerprint;
        uint256 blockCount;
        uint256 timestamp;
        address submitter;
    }

    /// @dev Sequential, append-only array of anchored block records.
    LogRecord[] private logs;

    /// @dev Sequential, append-only array of anchored chain checkpoints.
    Checkpoint[] private checkpoints;

    /// @notice Emitted whenever a local block hash is anchored on-chain.
    event LogAnchored(
        uint256 indexed index,
        bytes32 blockHash,
        address submitter
    );

    /// @notice Emitted whenever a full-chain fingerprint checkpoint is anchored.
    event CheckpointAnchored(
        uint256 indexed checkpointIndex,
        bytes32 chainFingerprint,
        uint256 blockCount,
        uint256 timestamp,
        address submitter
    );

    /// @dev Restricts state-changing functions to the contract owner.
    modifier onlyOwner() {
        require(msg.sender == owner, "Only contract owner can perform this action");
        _;
    }

    /// @notice Sets the contract deployer as the immutable owner.
    constructor() {
        owner = msg.sender;
    }

    /**
     * @notice Anchors a new log-chain block hash on-chain.
     * @dev Enforces strict sequential ordering (index == logs.length) so on-chain
     *      indices always mirror the local hash-chain without gaps or overwrites.
     * @param index Block index in the local chain.
     * @param dataHash SHA-256 hash of the canonical log payload.
     * @param blockHash Full SHA-256 hash of the mined block.
     */
    function addLog(
        uint256 index,
        bytes32 dataHash,
        bytes32 blockHash
    ) external onlyOwner {
        require(index == logs.length, "Index mismatch: must append sequentially");

        logs.push(
            LogRecord({
                index: index,
                dataHash: dataHash,
                blockHash: blockHash,
                timestamp: block.timestamp,
                submitter: msg.sender
            })
        );

        emit LogAnchored(index, blockHash, msg.sender);
    }

    /**
     * @notice Returns the total number of anchored log blocks.
     */
    function totalLogs() external view returns (uint256) {
        return logs.length;
    }

    /**
     * @notice Reads an anchored log record by its sequential index.
     * @param index Position in the on-chain logs array.
     */
    function getLog(uint256 index)
        external
        view
        returns (
            uint256,
            bytes32,
            bytes32,
            uint256,
            address
        )
    {
        require(index < logs.length, "Log index out of bounds");
        LogRecord storage rec = logs[index];
        return (rec.index, rec.dataHash, rec.blockHash, rec.timestamp, rec.submitter);
    }

    /**
     * @notice Anchors a SHA-256 fingerprint representing all local block hashes combined.
     * @param chainFingerprint SHA-256 digest of concatenated block hashes.
     */
    function anchorCheckpoint(bytes32 chainFingerprint) external onlyOwner {
        uint256 checkpointIdx = checkpoints.length;
        checkpoints.push(
            Checkpoint({
                chainFingerprint: chainFingerprint,
                blockCount: logs.length,
                timestamp: block.timestamp,
                submitter: msg.sender
            })
        );

        emit CheckpointAnchored(
            checkpointIdx,
            chainFingerprint,
            logs.length,
            block.timestamp,
            msg.sender
        );
    }

    /**
     * @notice Returns the total number of anchored checkpoints.
     */
    function totalCheckpoints() external view returns (uint256) {
        return checkpoints.length;
    }

    /**
     * @notice Returns the most recently anchored checkpoint, or zero values if none exist.
     */
    function getLatestCheckpoint()
        external
        view
        returns (
            bytes32 chainFingerprint,
            uint256 blockCount,
            uint256 timestamp,
            address submitter
        )
    {
        if (checkpoints.length == 0) {
            return (bytes32(0), 0, 0, address(0));
        }
        Checkpoint storage cp = checkpoints[checkpoints.length - 1];
        return (cp.chainFingerprint, cp.blockCount, cp.timestamp, cp.submitter);
    }
}
